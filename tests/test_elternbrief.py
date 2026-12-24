"""Letters to parents: same facts in both versions, gaps instead of guesses, no contradictions."""
from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import elternbrief as eb  # noqa: E402
from test_skill_routing import parse_frontmatter  # noqa: E402

TEXT = (ROOT / "plugin/skills/at-elternbrief/SKILL.md").read_text(encoding="utf-8")
ORDER = json.loads(re.search(r"```json\n(.+?)```", TEXT, re.S).group(1))


def order(angaben=None, **kw) -> dict:
    o = {**copy.deepcopy(ORDER), **kw}
    o["angaben"] = {**o["angaben"], **(angaben or {})}
    return o


def rows(doc: dict) -> dict:
    return dict(next(b for b in doc["sections"][0]["blocks"] if b["type"] == "table")["rows"])


def notes(o: dict) -> str:
    eb.build(o)
    return " ".join(eb.hinweise_zum_auftrag(o))


def test_both_versions_carry_the_same_facts():
    a, b = eb.build(order())["documents"]
    assert [a["id"], b["id"]] == ["elternbrief", "elternbrief_einfach"]
    assert rows(a)["**Datum**"] == rows(b)["**Wann?**"] == "Freitag, 14. Mai 2027"
    assert rows(a)["**Beginn**"] == "8:00 Uhr" and rows(b)["**Was kostet es?**"] == "6 Euro"
    assert "Montag, 10. Mai 2027" in json.dumps(a, ensure_ascii=False)
    assert "Montag, 10. Mai 2027" in json.dumps(b, ensure_ascii=False)


def test_missing_facts_are_gaps_and_the_only_note_on_the_example():
    a = eb.build(order())["documents"][0]
    assert rows(a)["**Bitte mitgeben**"] == eb.LISTE
    assert notes(order()) == "Als Lücke gedruckt, bitte ergänzen: Bitte mitgeben."


def test_expected_facts_become_gaps_unless_they_do_not_apply():
    o = {"anlass": "ausflug", "betreff": "Ausflug", "klasse": "3a", "text": ["wir wandern."]}
    assert list(rows(eb.build(o)["documents"][0]).values()) == [eb.LUECKE] * 5 + [eb.LISTE]
    for name in ("Datum des Briefes", "Schule", "Name der Lehrkraft", "Kosten"):
        assert name in notes(o)
    assert "**Kosten**" not in rows(eb.build({**o, "entfaellt": ["kosten"]})["documents"][0])


@pytest.mark.parametrize("change, reason", [
    ({"text": ["am Donnerstag, 14. Mai, wandern wir."]}, "Das ist ein Freitag"),
    ({"betreff": "Wandertag am Montag, 14. Mai"}, "Das ist ein Freitag"),
    ({"text": ["am 31. April wandern wir."]}, "kein gültiges Datum"),
    ({"angaben": {"ende": "07:00"}}, "„ende“ muss nach"),
    ({"angaben": {"treffzeit": "08:15"}}, "„beginn“ muss nach „treffzeit“"),
    ({"angaben": {"datum": "Donnerstag, 2027-05-14"}}, "ist ein Freitag, kein Donnerstag"),
    ({"abschnitt": {"bis": "Dienstag, 2027-05-10", "text": "Gelesen."}}, "ist ein Montag, kein Dienstag"),
    ({"angaben": {"bezahlung": "Anzahlung bis Donnerstag, 30. April 2027"}}, "Das ist ein Freitag"),
    ({"angaben": {"datum": "2027-02-30"}}, "gültiges Datum"),
    ({"angaben": {"datum": "2027-05-01"}}, "vor dem Datum des Briefes"),
    ({"angaben": {"datum_bis": "2027-05-13"}}, "„datum_bis“"),
    ({"angaben": {"beginn": "8 Uhr"}}, "Uhrzeit"),
    ({"angaben": {"kosten": -1}}, "Betrag"),
    ({"angaben": {"jause": "ja"}}, "weitere"),
    ({"entfaellt": ["kosten"]}, "zugleich"),
    ({"abschnitt": {"bis": "2027-05-20", "text": "Gelesen."}}, "nach dem Termin"),
    ({"abschnitt": {"bis": "2027-05-03", "text": "Gelesen."}}, "nicht nach dem Datum des Briefes"),
    ({"abschnitt": {"bis": "2027-05-10"}}, "„abschnitt“ braucht"),
    ({"anlass": "beschwerde"}, "„anlass“"),
    ({"kind": "Max"}, "Unbekanntes Feld"),
    ({"text": []}, "„text“ fehlt"),
])
def test_contradictions_are_refused(change, reason):
    with pytest.raises(eb.AuftragFehler, match=re.escape(reason)):
        eb.build(order(**change))


def test_date_without_year_is_the_nearest_one():
    o = order({"datum": "2026-12-18"}, briefdatum="2026-12-10", betreff="Adventfeier", abschnitt=None,
              text=["die Schule beginnt wieder am Donnerstag, 7. Jänner."], text_einfach=[], schluss_einfach=[])
    assert "„Donnerstag, 7. Jänner“ steht im Text" in notes(o)


@pytest.mark.parametrize("change, expected", [
    ({"angaben": {"datum": "2027-05-15"}, "text": ["wir wandern."], "betreff": "Wandertag"}, "Wochenende"),
    ({"text": ["wir treffen uns um 9 Uhr."]}, "„9 Uhr“ steht im Text"),
    ({"text": ["der Ausflug kostet 7 €."]}, "„7 €“ steht im Text"),
    ({"text": ["wir fahren mit 2 Bussen."]}, "nur in einer der beiden Fassungen: 2"),
    ({"text_einfach": ["wir wandern mit allen Kindern der Klasse auf den hohen Schlossberg und essen dort Jause."]},
     "mehr als 12 Wörtern"),
    ({"text_einfach": [], "schluss_einfach": []}, "Keine Fassung in einfacher Sprache"),
    ({"schluss": ["Bitte geben Sie die Einwilligung für Fotos."]}, "Formular der Schule"),
    ({"schluss": ["Beim Fest machen wir Fotos. Bitte stimmen Sie dem zu."]}, "Formular der Schule"),
    ({"anlass": "schularbeit", "angaben": {"datum": "2027-05-07"}, "abschnitt": None}, "§ 7 Abs. 5"),
])
def test_doubtful_letters_are_reported(change, expected):
    assert expected in notes(order(**change))


@pytest.mark.parametrize("text", ["wir treffen uns um 8 Uhr.", "wir treffen uns um 8:00 Uhr.",
                                  "der Ausflug kostet 6 €.", "der Ausflug kostet 6,00 Euro."])
def test_facts_repeated_correctly_are_not_reported(text):
    assert "steht im Text" not in notes(order(text=[text]))


def test_no_needless_notes():
    """All three came up in the trial run."""
    assert "nur in einer" not in notes(order(text=["die 3a wandert."], text_einfach=["wir wandern."]))
    maths = "Das sind Rechnungen wie 3 mal 4. 3 mal 4 heißt: 4 und 4 und 4."
    assert "Wörtern" not in notes(order(text_einfach=[maths]))
    paid = order({"bezahlung": "100 Euro bis 30. April"}, text=["bitte zahlen Sie bis 30. April."])
    assert "steht im Text" not in notes(paid)


def test_several_days_and_meeting_time():
    o = order({"datum": "2027-06-07", "datum_bis": "2027-06-11", "treffzeit": "07:30", "ende": None},
              betreff="Projektwoche", text=["wir fahren weg."], text_einfach=["wir fahren weg."])
    del o["angaben"]["beginn"]
    a, b = map(rows, eb.build(o)["documents"])
    assert a["**Datum**"] == "Montag, 7. Juni 2027 bis Freitag, 11. Juni 2027"
    assert a["**Treffzeit**"] == b["**Wann treffen wir uns?**"] == "7:30 Uhr"
    assert "**Ende am letzten Tag**" in a and "**Ende am letzten Tag**" in b
    assert not any("Beginn" in k for k in a)


def test_slip_offers_choices_and_stays_together():
    o = order(abschnitt={"text": "Zum Elternabend:", "auswahl": ["Ich komme."], "felder": ["Anzahl"]})
    slip = eb.build(o)["documents"][1]["sections"][0]["blocks"][-1]
    assert slip["type"] == "group" and "☐  Ich komme." in [b["text"] for b in slip["blocks"]]
    assert "Rückgabefrist" in notes(o)


def test_letter_renders_as_word_file(tmp_path):
    (tmp_path / "a.json").write_text(json.dumps(order(ki_hinweis=False)), encoding="utf-8")
    assert eb.main([str(tmp_path / "a.json"), "-o", str(tmp_path / "b.json")]) == 0
    script = ROOT / "plugin/skills/at-unterrichtsplanung/scripts/render_documents.py"
    run = subprocess.run([sys.executable, str(script), str(tmp_path / "b.json"), "--format", "docx",
                          "--outdir", str(tmp_path)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert (tmp_path / "elternbrief_einfach.docx").is_file()
    page = (tmp_path / "elternbrief.html").read_text(encoding="utf-8").split("</style>")[1]
    assert "Maria Muster" in page and "Mit KI erstellt" not in page and "RIS" not in page


def test_facts_get_more_room_than_their_labels():
    for doc in eb.build(order())["documents"]:
        table = next(b for b in doc["sections"][0]["blocks"] if b["type"] == "table")
        label, fact = table["breiten"]
        assert 0.28 <= label / (label + fact) <= 0.35  # „Was braucht Ihr Kind?“ needs 0.27


def test_bad_order_exits_with_reason(tmp_path, capsys):
    (tmp_path / "a.json").write_text("{", encoding="utf-8")
    assert eb.main([str(tmp_path / "a.json")]) == 2
    assert "Fehler" in capsys.readouterr().err


def test_routing_and_paths():
    fm = parse_frontmatter(TEXT)
    assert fm["name"] == "at-elternbrief" and len(fm["description"]) <= 1024
    claims, excluded = fm["description"].split("NICHT", 1)
    assert "Elternbrief" in claims and "VOR jeder Rückfrage laden" in claims
    for other in ("einzelnes Kind", "Einwilligungen", "Übersetzungen", "at-leistungsfeststellung"):
        assert other in excluded
    for path in re.findall(r"plugin/[\w/.-]+\.(?:py|md)", TEXT):
        assert (ROOT / path).is_file(), path
