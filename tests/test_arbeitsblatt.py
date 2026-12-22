"""arbeitsblatt.py: a teacher's Word worksheet is read, changed in place and compared."""
from __future__ import annotations

import copy
import hashlib
import io
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

docx = pytest.importorskip("docx")
from docx.oxml import parse_xml  # noqa: E402
from docx.shared import Pt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import arbeitsblatt as ab  # noqa: E402

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
      'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
      'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
      'xmlns:v="urn:schemas-microsoft-com:vml"')


def png() -> io.BytesIO:
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    raw = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) \
        + chunk(b"IDAT", zlib.compress((b"\0" + b"\xff\0\0" * 2) * 2)) + chunk(b"IEND", b"")
    return io.BytesIO(raw)


@pytest.fixture()
def blatt(tmp_path) -> Path:
    """a1 title, a2 task in split runs, a3/a4+a5/a6 table, a7 picture, a8 fraction, a9 box, a10 header."""
    d = docx.Document()
    d.sections[0].header.paragraphs[0].text = "Klasse 3b"
    d.add_heading("Rechnen im Herbst", 1)
    p = d.add_paragraph()
    p.add_run("1. ")
    p.add_run("Rechne").bold = True
    p.add_run(" aus: 3")
    p.add_run("4 + 28 = ")
    p.add_run("____").font.size = Pt(20)
    t = d.add_table(rows=2, cols=2)
    for z, (x, y) in enumerate((("45 + 17 =", "x"), ("62 - 35 =", "y"))):
        t.cell(z, 0).text, t.cell(z, 1).text = x, y
    p = d.add_paragraph("Wie viele Äpfel? ")
    p.add_run().add_picture(png())
    p.add_run(" Schreibe:\t")
    d.element.body.insert(-1, parse_xml(
        f'<w:p {NS}><w:r><w:t>Male </w:t></w:r><m:oMath><m:f><m:num><m:r><m:t>3</m:t></m:r></m:num>'
        '<m:den><m:r><m:t>4</m:t></m:r></m:den></m:f></m:oMath><w:r><w:t> an.</w:t></w:r></w:p>'))
    box = '<w:txbxContent><w:p><w:r><w:t>Tipp: Zehner zuerst</w:t></w:r></w:p></w:txbxContent>'
    d.element.body.insert(-1, parse_xml(
        f'<w:p {NS}><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:txbx>{box}'
        f'</wps:txbx></w:drawing></mc:Choice><mc:Fallback><w:pict><v:textbox>{box}</v:textbox>'
        '</w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>'))
    pfad = tmp_path / "blatt.docx"
    d.save(str(pfad))
    return pfad


def texte(pfad: Path) -> dict[str, str]:
    return {t["id"]: t["text"] for t in ab.Blatt(pfad).teile}


def test_reads_everything_once_in_order(blatt):
    assert list(texte(blatt).values()) == [
        "Rechnen im Herbst", "1. Rechne aus: 34 + 28 = ____", "45 + 17 =", "x", "62 - 35 =", "y",
        "Wie viele Äpfel? ⟨Bild 1⟩ Schreibe:⇥", "Male ⟦3/4⟧ an.", "⟨Zeichnung 1⟩",
        "Tipp: Zehner zuerst", "Klasse 3b"]
    orte = {t["id"]: t.get("ort") for t in ab.Blatt(blatt).teile}
    assert orte["a5"] == "Tabelle Zeile 2 Spalte 1"
    assert orte["a10"] == "Textfeld" and orte["a11"] == "Kopfzeile"


def test_changes_keep_format_pictures_and_original(blatt, tmp_path):
    vorher = hashlib.sha256(blatt.read_bytes()).digest()
    neu = tmp_path / "neu.docx"
    bericht = ab.anwenden(blatt, {"texte": {
        "a2": "1. Rechne aus: 57 + 28 = ____",
        "a7": "Wie viele Birnen sind das? ⟨Bild 1⟩ Schreibe auf:⇥",
        "a8": "Bemale ⟦3/4⟧ davon.", "a10": "Tipp: Einer zuerst"}}, neu)
    assert hashlib.sha256(blatt.read_bytes()).digest() == vorher
    assert texte(neu)["a7"] == "Wie viele Birnen sind das? ⟨Bild 1⟩ Schreibe auf:⇥"
    d = docx.Document(str(neu))
    runs = [r for r in d.paragraphs[1].runs if r.text]
    assert [r.text for r in runs if r.bold] == ["Rechne"]
    assert [r.text for r in runs if r.font.size == Pt(20)] == ["____"]
    assert len(d.inline_shapes) == 1
    xml = d.element.xml
    assert xml.count("Tipp: Einer zuerst") == 2 and "Zehner zuerst" not in xml  # both copies
    assert any("Zahlen: 34 → 57" in z for z in bericht)
    assert any("Unverändert: 7 von 11" in z for z in bericht)


def test_remove_and_insert(blatt, tmp_path):
    neu = tmp_path / "neu.docx"
    ab.anwenden(blatt, {"entfernen": ["a5", "a6"], "einfuegen": [
        {"nach": "a2", "text": "2. Erkläre."}, {"nach": "a2", "wie": "a1", "text": "3. Zeichne."}]}, neu)
    d = docx.Document(str(neu))
    assert [p.text for p in d.paragraphs[1:4]] == [
        "1. Rechne aus: 34 + 28 = ____", "2. Erkläre.", "3. Zeichne."]
    assert d.paragraphs[3].style.name == "Heading 1"
    assert len(d.tables[0].rows) == 1


def test_whole_table_can_go_but_cells_keep_a_paragraph(blatt, tmp_path):
    neu = tmp_path / "neu.docx"
    ab.anwenden(blatt, {"entfernen": ["a3", "a4", "a5", "a6"]}, neu)
    assert not docx.Document(str(neu)).tables
    ab.anwenden(blatt, {"entfernen": ["a4"]}, neu)
    d = docx.Document(str(neu))
    assert len(d.tables[0].rows) == 2 and len(d.tables[0].cell(0, 1).paragraphs) == 1


def test_larger_type(blatt, tmp_path):
    neu = tmp_path / "neu.docx"
    ab.anwenden(blatt, {"schrift_faktor": 1.5}, neu)
    alt, d = docx.Document(str(blatt)), docx.Document(str(neu))
    assert [r.font.size for r in d.paragraphs[1].runs if r.text == "____"] == [Pt(30)]
    assert d.styles["Heading 1"].font.size > alt.styles["Heading 1"].font.size


@pytest.mark.parametrize("auftrag, meldung", [
    ({"texte": {"a99": "x"}}, "gibt es im Original nicht"),
    ({"texte": {"a7": "Wie viele Birnen?"}}, "Marken"),
    ({"texte": {"a8": "Male ⟦1/2⟧ an."}}, "Marken"),
    ({"texte": {"a2": " "}}, "leerer Text"),
    ({"texte": {"a2": "x"}, "entfernen": ["a2"]}, "Zugleich"),
    ({"einfuegen": [{"nach": "a2", "text": "Male ⟦1/2⟧"}]}, "Formeln"),
    ({"bilder": {"Bild 7": {"type": "menge", "bild": "apfel", "anzahl": 2}}}, "Vorhanden: Bild 1"),
    ({"bilder": {"Bild 1": {"type": "menge", "bild": "gibtsnicht", "anzahl": 2}}}, "Abbildung"),
    ({"bilder": {"Bild 1": {"type": "paragraph", "text": "x"}}}, "Als Bild geht nur"),
    ({"bilder": {"Bild 1": {"type": "menge", "bild": "apfel", "anzahl": 2}}, "entfernen": ["a7"]},
     "zugleich getauscht"),
    ({"einfuegen": [{"nach": "a11", "baustein": {"type": "menge", "bild": "apfel", "anzahl": 2}}]},
     "Kopf- und Fußzeile"),
    ({"schrift_faktor": "groß"}, "schrift_faktor"),
    ({"text": {}}, "Feldern"),
    ({}, "Feldern"),
])
def test_bad_orders_are_refused_without_output(blatt, tmp_path, auftrag, meldung):
    neu = tmp_path / "neu.docx"
    with pytest.raises(ab.Fehler, match=meldung):
        ab.anwenden(blatt, auftrag, neu)
    assert not neu.exists()


def test_never_overwrites_the_original(blatt):
    with pytest.raises(ab.Fehler, match="Original"):
        ab.anwenden(blatt, {"entfernen": ["a1"]}, blatt)


def test_other_files_get_a_helpful_message(tmp_path, capsys):
    kaputt = tmp_path / "x.docx"
    kaputt.write_text("kein Word")
    assert ab.main(["lesen", str(kaputt)]) == 2
    assert ab.main(["lesen", str(tmp_path / "x.doc")]) == 2
    assert "soffice" in capsys.readouterr().err


def test_pictures_are_written_out(blatt, tmp_path, capsys):
    assert ab.main(["lesen", str(blatt), "--bilder", str(tmp_path / "b"),
                    "--json", str(tmp_path / "o.json")]) == 0
    assert (tmp_path / "b/bild_1.png").read_bytes().startswith(b"\x89PNG")
    assert len(json.loads((tmp_path / "o.json").read_text())["teile"]) == 11


def test_numbers_ignore_numbering():
    assert ab.zahlen("1. 34 + 28 = ____") == ["34", "28"]
    assert ab.zahlen("Aufgabe 2: 12.500 kg und 3,5 m ⟨Bild 4⟩") == ["12500", "3,5"]
    assert ab.zahlen("Male ⟦3/4⟧ an.") == ["3", "4"]


ORIGINAL = {"teile": [{"id": "a1", "text": "Name:"}, {"id": "a2", "text": "1. Rechne: 34 + 28"},
                      {"id": "a3", "text": "2. Rechne: 60 - 7"}]}
MATERIAL = {
    "shared": {"p1": {"student": "Rechne: 34 + 28", "loesung": {"ergebnis": "62"}}},
    "documents": [{"id": "blatt", "audience": "student", "sections": [
        {"blocks": [{"type": "group", "blocks": [{"type": "from_shared", "key": "p1", "label": "1"}]}]}]}],
    "anpassung": {"rahmen": ["a1"], "zuordnung": {"p1": ["a2"]}, "weggelassen": {"a3": "zu lang"}}}


def test_comparison_accepts_a_complete_mapping():
    probleme, hinweise = ab.abgleich(ORIGINAL["teile"], MATERIAL, wortgleich=True)
    assert probleme == [] and len(hinweise) == 1 and "zu lang" in hinweise[0]


def test_comparison_finds_lost_added_and_altered_parts():
    m = copy.deepcopy(MATERIAL)
    m["anpassung"]["weggelassen"] = {}
    m["shared"]["p1"]["student"] = "Rechne: 34 + 29"
    m["shared"]["p2"] = {"student": "Erkläre.", "loesung": {"erwartung": "…"}}
    m["documents"][0]["sections"][0]["blocks"].append({"type": "from_shared", "key": "p2"})
    probleme, hinweise = ab.abgleich(ORIGINAL["teile"], m)
    assert any(p.startswith("a3 fehlt") for p in probleme)
    assert any("p2" in p for p in probleme)
    assert len(probleme) == 2 and "28" in hinweise[0] and "29" in hinweise[0]
    assert len(ab.abgleich(ORIGINAL["teile"], m, wortgleich=True)[0]) == 3


APFEL = {"type": "menge", "bild": "apfel", "anzahl": 5}


def test_pictures_can_be_replaced_and_added_with_credit(blatt, tmp_path):
    neu = tmp_path / "neu.docx"
    ab.anwenden(blatt, {"texte": {"a7": "Wie viele? ⟨Bild 1⟩ Schreibe:⇥"}, "bilder": {"Bild 1": APFEL},
                        "einfuegen": [{"nach": "a1", "baustein": {
                            "type": "bildwoerter", "woerter": [{"bild": "igel"}]}},
                            {"nach": "a1", "text": "Schau genau."}]}, neu)
    teile = ab.Blatt(neu).teile
    texte_ = [t["text"] for t in teile]
    assert texte_[:3] == ["Rechnen im Herbst", "⟨Zeichnung 1⟩", "Schau genau."]
    assert "Wie viele? ⟨Zeichnung 2⟩ Schreibe:⇥" in texte_
    assert "der Igel" not in " ".join(texte_)  # labels in a drawing are not text of the sheet
    assert [z for t in teile for z in t.get("zeichnungen", [])] == [
        "Wörterliste: der Igel", "Bilder zum Zählen: Apfel"]
    offen = json.dumps(ab.geruest_aus(teile), ensure_ascii=False)
    assert f"Bilder zum Zählen: Apfel; {ab.PLATZHALTER}" in offen  # the count is not given away
    d = docx.Document(str(neu))
    assert not d.inline_shapes or all(s.type != 3 for s in d.inline_shapes)
    fuss = " ".join(p.text for p in d.sections[0].footer.paragraphs)
    assert "Mit KI angepasst." in fuss and "CC BY-SA 4.0" in fuss
    ids = [e.get("id") for e in d.element.iter(ab.WP + "docPr")]
    assert len(ids) == len(set(ids))


def test_footer_note_only_for_changed_content_and_can_be_declined(blatt, tmp_path):
    neu = tmp_path / "neu.docx"
    for auftrag in ({"schrift_faktor": 1.2}, {"entfernen": ["a2"]},
                    {"texte": {"a1": "Herbst"}, "ki_hinweis": False}):
        ab.anwenden(blatt, auftrag, neu)
        assert not any("KI" in t for t in texte(neu).values())
    ab.anwenden(blatt, {"bilder": {"Bild 1": APFEL}, "ki_hinweis": False}, neu)
    assert "Bilder: OpenMoji (openmoji.org), CC BY-SA 4.0." in texte(neu).values()  # licence


def test_scaffold_matches_the_sheet_and_waits_for_solutions(blatt, tmp_path, capsys):
    import pruefe_aufgaben as pa
    ziel = tmp_path / "a.json"
    assert ab.main(["geruest", str(blatt), "-o", str(ziel), "--stufe", "3. Schulstufe",
                    "--fach", "Mathematik"]) == 0
    m = json.loads(ziel.read_text(encoding="utf-8"))
    assert m["documents"][0]["title"] == "Rechnen im Herbst"
    assert m["anpassung"]["rahmen"] == ["a1", "a11"]
    student = m["shared"]["p1"]["student"]
    assert student.startswith("Rechne aus: 34 + 28") and "45 + 17 =   |   x" in student
    assert ab.main(["vergleichen", str(blatt), str(ziel), "--wortgleich"]) == 1  # picture open
    assert "noch nicht beschrieben" in capsys.readouterr().out
    assert any(v.regel == pa.REGEL_LOESUNG_FEHLT for v in pa.pruefe_daten(m))
    m["shared"]["p1"]["student"] = student.replace(ab.PLATZHALTER, "7 Äpfel")
    assert ab.abgleich(ab.Blatt(blatt).teile, m, wortgleich=True) == ([], [])
    assert ab.main(["geruest", str(blatt), "-o", str(ziel)]) == 2  # never overwritten


def test_scaffold_finds_tasks_in_different_styles():
    def aufgaben(*zeilen):
        teile = [{"id": f"a{i}", "text": z} for i, z in enumerate(zeilen, 1)]
        g = ab.geruest_aus(teile)
        return g["anpassung"]["zuordnung"], [b["blocks"][0].get("label")
                                             for b in g["documents"][0]["sections"][0]["blocks"]]
    assert aufgaben("Titel", "Aufgabe 1: Lies.", "2.5 kg Mehl", "2) Schreibe.", "★ Extra") == (
        {"p1": ["a2", "a3"], "p2": ["a4"], "p3": ["a5"]}, ["1", "2", None])
    assert aufgaben("Titel", "Lies.", "Male.")[0] == {"p1": ["a2", "a3"]}
